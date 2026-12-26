//! Watermark Editor: đặt nhiều logo, chữ lên ảnh, kéo thẳng trên ảnh để đặt chỗ, kéo góc để đổi cỡ. Hình xem thử do chính phần xuất ảnh vẽ
//! (mark.rs) nên giống hệt file xuất ra; tab Export dùng chung hình này.
use super::{boxes::Frame, export::{put, Check, Field, Pick}};
use crate::{crew, look, mark::{self, Mark}, model::*, pics, settings::{tweak, SETTINGS}, ship, stage};
use ces_core::plane::Plane;
use dioxus::{core::spawn_forever, prelude::*};
use std::{collections::BTreeMap, sync::{Arc, Mutex}};

/// Hình xem thử: lần dựng thứ mấy, của ảnh nào, khung từng logo.
#[derive(Clone, PartialEq, Default)]
pub struct Shot {
    pub n: u32,
    pub id: u32,
    boxes: Vec<Option<[f32; 4]>>,
}
pub static SHOT: GlobalSignal<Shot> = Signal::global(Shot::default);
pub static JPG: Mutex<Vec<u8>> = Mutex::new(Vec::new());
/// Logo đang sửa.
static AT: GlobalSignal<usize> = Signal::global(|| 0);
static BASE: Mutex<Option<(u32, u32, Arc<Plane>)>> = Mutex::new(None);

fn base(p: &Photo) -> Option<Arc<Plane>> {
    let mut b = BASE.lock().unwrap();
    if let Some((id, ver, s)) = b.as_ref() { if (*id, *ver) == (p.id, p.ver) { return Some(s.clone()) } }
    let large = stage::large((p.id, p.ver, false));
    let sharp = large.is_some(); // chưa có bản lớn thì tạm dùng ảnh nhỏ, không giữ lại
    let d = large.map(|b| b.to_vec()).or_else(|| std::fs::read(crate::shelf::file(p.id, "_s.jpg")).ok())?;
    let s = Arc::new(pics::decode_for(&d, 1, 1400).ok()?.plane().fit(1400));
    if sharp { *b = Some((p.id, p.ver, s.clone())) }
    Some(s)
}

/// Dựng lại hình xem thử mỗi khi đổi logo, đổi ảnh. Đang dựng mà đổi tiếp thì dựng xong làm luôn lượt mới nhất.
pub fn use_brand() {
    let mut busy = use_signal(|| false);
    let mut due = use_signal(|| false);
    use_effect(move || {
        let _ = (SETTINGS.read().out.mark.clone(), SETTINGS.read().out.wide, current().is_some_and(|p| look::large_ready(&p)));
        if *PAGE.read() != Page::Export && *SHEET.read() != Some(Sheet::Mark) { return }
        if let Some(id) = *NOW.read() { if photo(id).is_some_and(|p| !look::large_ready(&p)) { look::prepare(vec![id]) } }
        if *busy.peek() { due.set(true); return }
        busy.set(true);
        spawn_forever(async move {
            loop {
                due.set(false);
                let (Some(p), o) = (current(), SETTINGS.peek().out.clone()) else { break };
                let id = p.id;
                let got = crew::run(move || { let b = base(&p)?; let (w, h) = ship::size_of(&o, &p); mark::preview(&b, &o.mark, b.w.max(b.h) as f32 / w.max(h).max(1) as f32) }).await.flatten();
                if let Some((jpg, boxes)) = got {
                    *JPG.lock().unwrap() = jpg;
                    let n = SHOT.peek().n + 1;
                    *SHOT.write() = Shot { n, id, boxes };
                }
                if !*due.peek() { break }
            }
            busy.set(false);
        });
    });
}

fn edit(f: impl FnOnce(&mut Mark)) {
    let i = *AT.peek();
    put(|o| f(o.mark.nth_mut(i)));
}

/// Kéo trên hình: m0, m1... là dời logo đó, size là đổi cỡ logo đang sửa. x, y tính theo phần của ảnh.
pub fn hand(k: &str, h: &str, x: f32, y: f32) {
    static HELD: Mutex<Option<(bool, f32, f32, f32, f32)>> = Mutex::new(None); // đổi cỡ?, lệch từ tâm tới chuột, tầm với, cỡ lúc đầu
    let ratio = current().map_or(1.5, |p| p.ratio());
    let far = |a: f32, b: f32| (a * ratio).hypot(b);
    let mid = |i: usize| SHOT.peek().boxes.get(i).copied().flatten().map(|b| (b[0] + b[2] / 2.0, b[1] + b[3] / 2.0));
    match k {
        "down" => {
            if let Some(i) = h.strip_prefix('m').and_then(|i| i.parse().ok()) { *AT.write() = i }
            let i = *AT.peek();
            let Some((cx, cy)) = mid(i).filter(|_| h == "size" || h.starts_with('m')) else { return };
            *HELD.lock().unwrap() = Some((h == "size", cx - x, cy - y, far(cx - x, cy - y).max(0.01), SETTINGS.peek().out.mark.nth(i).size));
        }
        "move" => {
            let Some((size, dx, dy, reach, was)) = *HELD.lock().unwrap() else { return };
            if size {
                let Some((cx, cy)) = mid(*AT.peek()) else { return };
                let v = was * far(cx - x, cy - y) / reach;
                return edit(|m| { m.mode = "own".into(); m.size = if m.px { v.clamp(8.0, 6000.0).round() } else { (v.clamp(1.0, 100.0) * 10.0).round() / 10.0 } });
            }
            let snap = |v: f32| if (v - 50.0).abs() < 1.2 { 50.0 } else { (v.clamp(0.0, 100.0) * 10.0).round() / 10.0 }; // gần giữa thì hút vào giữa
            let to = [snap((x + dx) * 100.0), snap((y + dy) * 100.0)];
            edit(|m| { m.anchor = "free".into(); m.at = to });
        }
        _ => *HELD.lock().unwrap() = None,
    }
}

fn choose(title: &'static str, f: fn(&mut Mark, String)) {
    spawn_forever(async move {
        if let Some(d) = rfd::AsyncFileDialog::new().set_title(title).add_filter("Hình", &["png", "webp", "jpg", "jpeg", "tif", "tiff"]).pick_file().await { let s = d.path().to_string_lossy().to_string(); edit(|m| f(m, s)) }
    });
}

#[component]
fn Bar(name: &'static str, value: f32, min: f32, max: f32, unit: &'static str, set: EventHandler<f32>, #[props(default)] off: bool) -> Element {
    rsx! { Field { name,
        input { r#type: "range", min: "{min}", max: "{max}", step: if max - min > 300.0 { "1" } else { "0.5" }, disabled: off, value: "{value}", style: "--p:{((value - min) / (max - min)).clamp(0.0, 1.0)};--z:0", "aria-label": name, oninput: move |e| if let Ok(v) = e.value().parse() { set.call(v) } }
        input { r#type: "text", class: "num2", disabled: off, "aria-label": "{name}, gõ số", value: "{(value * 10.0).round() / 10.0}", onchange: move |e| if let Ok(v) = e.value().replace(',', ".").trim().parse::<f32>() { set.call(v.clamp(min, max)) } }
        output { "{unit}" } } }
}

#[component]
pub fn MarkBox() -> Element {
    let whole = SETTINGS.read().out.mark.clone();
    let mine = SETTINGS.read().marks.clone();
    let at = (*AT.read()).min(whole.count() - 1);
    use_effect(move || { let n = SETTINGS.read().out.mark.count(); if *AT.peek() >= n { *AT.write() = 0 } });
    let m = whole.nth(at).clone();
    let mut fonts = use_signal(BTreeMap::<String, Vec<String>>::new);
    use_hook(|| spawn(async move { if let Some(f) = crew::run(|| mark::fonts().iter().map(|(k, v)| (k.clone(), v.keys().cloned().collect())).collect::<BTreeMap<_, Vec<_>>>()).await { fonts.set(f) } }));
    let mut save = use_signal(|| None::<String>);
    let p = current();
    let shot = SHOT.read().clone();
    let title = |i: usize, m: &Mark| match m.kind.as_str() { "text" => format!("{}. Chữ: {}", i + 1, m.text.lines().next().unwrap_or("").chars().take(24).collect::<String>()), "image" => format!("{}. {}", i + 1, std::path::Path::new(&m.image).file_name().map_or("Chưa chọn hình".into(), |n| n.to_string_lossy().to_string())), _ => format!("{}. Logo CES", i + 1) };
    let add = move |m: Mark| { let n = SETTINGS.peek().out.mark.count(); if n < mark::MOST { put(|o| o.mark.more.push(Mark { more: vec![], ..m })); *AT.write() = n } };
    let (text, free, own, full) = (m.kind == "text", m.anchor == "free", m.mode == "own", whole.count() >= mark::MOST);
    let unit = if m.px { "px" } else { "%" };
    let (most, gap) = if m.px { (6000.0, 2000.0) } else { (100.0, 50.0) };
    let file = |f: &str| if f.is_empty() { "chưa chọn".to_string() } else { std::path::Path::new(f).file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default() };
    rsx! {
        Frame { title: "Watermark Editor", class: "mark",
            div { class: "two",
                div { class: "canvas",
                    if let Some(p) = p.filter(|p| shot.n > 0 && shot.id == p.id) {
                        div { class: "sheet", "data-pad": "mark", style: "--r:{p.ratio()}",
                            img { src: "/ces/o/dau/{shot.n}", alt: "{p.name} đã gắn logo", draggable: "false" }
                            for (i, b) in shot.boxes.iter().enumerate() { if let Some(b) = b {
                                i { key: "{i}", class: if i == at { "frame on" } else { "frame" }, "data-h": "m{i}", style: "left:{b[0] * 100.0}%;top:{b[1] * 100.0}%;width:{b[2] * 100.0}%;height:{b[3] * 100.0}%",
                                    if i == at { for c in ["tl", "tr", "bl", "br"] { b { key: "{c}", class: "h {c}", "data-h": "size" } } } }
                            } }
                        }
                        p { class: "hint", "Kéo logo để đặt chỗ, kéo góc để đổi cỡ." button { class: "tiny", title: "Ảnh trước", "aria-label": "Xem thử trên ảnh trước", onclick: |_| walk(-1), "‹" } button { class: "tiny", title: "Ảnh kế", "aria-label": "Xem thử trên ảnh kế", onclick: |_| walk(1), "›" } }
                    } else { p { class: "hint", "Mở một thư mục ảnh để xem thử logo trên ảnh." } }
                }
                div { class: "opts",
                    fieldset { legend { "Bộ watermark" }
                        div { class: "line2",
                            select { "aria-label": "Chọn bộ watermark", onchange: move |e| { let v = e.value(); let got = mark::builtin().into_iter().find(|b| b.0 == v).map(|b| b.1).or_else(|| SETTINGS.peek().marks.iter().find(|b| b.0 == v).map(|b| b.1.clone())); if let Some(m) = got { put(|o| o.mark = m); *AT.write() = 0 } },
                                option { value: "", selected: !mine.iter().any(|b| b.1 == whole) && !mark::builtin().iter().any(|b| b.1 == whole), "Tự đặt" }
                                for (n, b) in mark::builtin() { option { key: "{n}", value: n, selected: b == whole, "{n}" } }
                                for (n, b) in mine.iter() { option { key: "+{n}", value: "{n}", selected: *b == whole, "★ {n}" } }
                            }
                            if let Some(n) = save() { input { r#type: "text", "aria-label": "Tên bộ watermark", placeholder: "Tên bộ này", value: "{n}", oninput: move |e| save.set(Some(e.value())) }
                                button { disabled: n.trim().is_empty(), onclick: move |_| { let n = save.take().unwrap_or_default().trim().to_string(); let m = SETTINGS.peek().out.mark.clone(); tweak(|s| { s.marks.retain(|b| b.0 != n); s.marks.push((n, m)) }) }, "Lưu" } }
                            else { button { onclick: move |_| save.set(Some(String::new())), "Lưu..." } }
                            if let Some((n, _)) = mine.iter().find(|b| b.1 == whole).cloned() { button { title: "Xoá bộ đã lưu này", onclick: move |_| tweak(|s| s.marks.retain(|b| b.0 != n)), "Xoá" } }
                        }
                        div { class: "line2",
                            select { "aria-label": "Logo đang sửa", onchange: |e| if let Ok(i) = e.value().parse() { *AT.write() = i }, for i in 0..whole.count() { option { key: "{i}", value: "{i}", selected: i == at, "{title(i, whole.nth(i))}" } } }
                        }
                        div { class: "line2",
                            button { disabled: full, onclick: move |_| add(Mark { anchor: "br".into(), ..Default::default() }), "+ Logo" }
                            button { disabled: full, onclick: move |_| add(Mark { kind: "text".into(), anchor: "bl".into(), size: 18.0, ..Default::default() }), "+ Chữ" }
                            button { disabled: full, onclick: { let m = m.clone(); move |_| add(Mark { anchor: "free".into(), at: [55.0, 55.0], ..m.clone() }) }, "Nhân đôi" }
                            button { disabled: whole.count() == 1, onclick: move |_| { put(|o| o.mark.drop_nth(at)); *AT.write() = 0 }, "Bỏ" }
                        }
                    }
                    fieldset { legend { "Hình, chữ" }
                        Field { name: "Loại", Pick { value: m.kind.clone(), options: vec![("logo", "Logo CES"), ("image", "Hình khác"), ("text", "Chữ")], set: |v: String| edit(|m| m.kind = v), label: "Loại watermark" } }
                        if text {
                            Field { name: "Nội dung", textarea { rows: 2, "aria-label": "Nội dung chữ", value: "{m.text}", oninput: |e| edit(|m| m.text = e.value()) } }
                            Field { name: "Phông",
                                select { "aria-label": "Phông chữ", onchange: |e| edit(|m| m.font = e.value()), option { value: "", selected: m.font.is_empty(), "Phông của máy" } for f in fonts.read().keys().cloned() { option { key: "{f}", value: "{f}", selected: *f == m.font, "{f}" } } }
                                select { "aria-label": "Kiểu chữ", onchange: |e| edit(|m| m.style = e.value()), for s in fonts.read().get(&m.font).cloned().unwrap_or_else(|| vec!["Regular".into(), "Bold".into()]) { option { key: "{s}", value: "{s}", selected: s == m.style, "{s}" } } } }
                            Field { name: "Màu, canh", input { r#type: "color", "aria-label": "Màu chữ", value: "{m.color}", oninput: |e| edit(|m| m.color = e.value()) } Pick { value: m.align.clone(), options: vec![("left", "Canh trái"), ("center", "Canh giữa"), ("right", "Canh phải")], set: |v: String| edit(|m| m.align = v), label: "Canh dòng" } }
                            Bar { name: "Bóng đổ", value: m.shadow, min: 0.0, max: 100.0, unit: "%", set: |v| edit(|m| m.shadow = v) }
                            if m.shadow > 0.0 { Bar { name: "Bóng xa", value: m.shadow_off, min: 0.0, max: 100.0, unit: "", set: |v| edit(|m| m.shadow_off = v) } Bar { name: "Bóng mềm", value: m.shadow_soft, min: 0.0, max: 100.0, unit: "", set: |v| edit(|m| m.shadow_soft = v) } }
                        } else {
                            if m.kind == "image" { Field { name: "Hình", span { class: "path", "{file(&m.image)}" } button { onclick: |_| choose("Hình logo", |m, f| m.image = f), "Chọn..." } } }
                            Field { name: "Ảnh dọc", span { class: "path", if m.tall.is_empty() { "như trên" } else { "{file(&m.tall)}" } } button { title: "Logo riêng cho ảnh chụp dọc", onclick: |_| choose("Logo cho ảnh dọc", |m, f| m.tall = f), "Chọn..." } if !m.tall.is_empty() { button { onclick: |_| edit(|m| m.tall.clear()), "Bỏ" } } }
                            Field { name: "Nền sáng", span { class: "path", if m.bright.is_empty() { "như trên" } else { "{file(&m.bright)}" } } button { title: "Logo riêng khi chỗ gắn có nền sáng, ví dụ logo màu tối", onclick: |_| choose("Logo cho nền sáng", |m, f| m.bright = f), "Chọn..." } if !m.bright.is_empty() { button { onclick: |_| edit(|m| m.bright.clear()), "Bỏ" } } }
                        }
                    }
                    fieldset { legend { "Cỡ, vị trí" }
                        Field { name: "Cỡ theo", Pick { value: m.mode.clone(), options: vec![("own", "Tự chọn"), ("fit", "Vừa khít ảnh"), ("fill", "Phủ kín ảnh")], set: |v: String| edit(|m| m.mode = v), label: "Cách tính cỡ" }
                            if own { Pick { value: m.by.clone(), options: vec![("width", "Bề rộng"), ("height", "Bề cao"), ("long", "Cạnh dài"), ("short", "Cạnh ngắn")], set: |v: String| edit(|m| m.by = v), label: "Cỡ theo cạnh" }
                                Pick { value: if m.px { "px" } else { "%" }, options: vec![("%", "%"), ("px", "px")], set: |v: String| edit(|m| if m.px != (v == "px") { m.px = v == "px"; (m.size, m.inset, m.inset_v) = if m.px { (300.0, 40.0, 40.0) } else { (17.0, 3.0, 3.0) } }), label: "Đơn vị" } } }
                        if own { Bar { name: "Cỡ", value: m.size, min: 1.0, max: most, unit, set: |v| edit(|m| m.size = v) } }
                        Field { name: "Vị trí", div { class: "nine", for a in ["tl", "tc", "tr", "ml", "mc", "mr", "bl", "bc", "br"] { button { key: "{a}", class: if m.anchor == a { "on" }, "aria-label": "Vị trí {a}", onclick: move |_| edit(|m| m.anchor = a.into()) } } } if free { span { class: "hint", "đang đặt tự do" } } }
                        if free { Bar { name: "Tâm ngang", value: m.at[0], min: 0.0, max: 100.0, unit: "%", set: |v| edit(|m| m.at[0] = v) } Bar { name: "Tâm dọc", value: m.at[1], min: 0.0, max: 100.0, unit: "%", set: |v| edit(|m| m.at[1] = v) } }
                        else { Bar { name: "Cách ngang", value: m.inset, min: 0.0, max: gap, unit, set: |v| edit(|m| m.inset = v) } Bar { name: "Cách dọc", value: m.inset_v, min: 0.0, max: gap, unit, set: |v| edit(|m| m.inset_v = v) } }
                    }
                    fieldset { legend { "Hiệu ứng" }
                        Bar { name: "Độ đậm", value: m.opacity, min: 5.0, max: 100.0, unit: "%", set: |v| edit(|m| m.opacity = v) }
                        Bar { name: "Xoay", value: m.angle, min: -180.0, max: 180.0, unit: "°", set: |v| edit(|m| m.angle = v) }
                        Field { name: "Hoà vào ảnh", Pick { value: m.blend.clone(), options: vec![("normal", "Bình thường"), ("multiply", "Làm tối (bỏ nền trắng)"), ("screen", "Làm sáng (bỏ nền đen)"), ("overlay", "Overlay"), ("soft", "Soft Light")], set: |v: String| edit(|m| m.blend = v), label: "Hoà vào ảnh" } }
                        Field { name: "Lặp", Check { on: m.tile, text: "Lặp khắp ảnh", set: |v| edit(|m| m.tile = v) } if m.tile { Check { on: m.shift, text: "Hàng so le", set: |v| edit(|m| m.shift = v) } } }
                        if m.tile { Bar { name: "Khoảng hở", value: m.gap, min: 0.0, max: 400.0, unit: "%", set: |v| edit(|m| m.gap = v) } }
                    }
                }
            }
            footer { button { onclick: |_| { put(|o| o.mark = Mark::default()); *AT.write() = 0 }, "Về mặc định" } button { class: "main", onclick: |_| *SHEET.write() = None, "Xong" } }
        }
    }
}
