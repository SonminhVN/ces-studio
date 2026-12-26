//! Trang Nắn dáng của ngăn Masking: bóp mặt, chỉnh form người, cọ nắn tay. Phép nắn nằm ở ces_core::shape; AI đo dáng chạy ở nền (refine.rs).
use super::{develop::Slide, local::{alter, round, sides, Tabs}, tools::{self, uncut}};
use crate::{dials::*, model::*, refine};
use ces_core::{lens::Bend, shape::{self, Brush, Own, Push, Pt, Shape, DIALS, SLIDERS}};
use dioxus::prelude::*;

/// Đang chỉnh riêng người thứ mấy. None: mọi người.
static WHO: GlobalSignal<Option<usize>> = Signal::global(|| None);
/// Cọ đang cầm, cỡ (theo cạnh dài), độ mạnh.
static PEN: GlobalSignal<(Option<Brush>, f32, f32)> = Signal::global(|| (None, 0.06, 50.0));
/// Đang giữ nút So sánh: thấy ảnh lúc chưa nắn.
pub static PEEK: GlobalSignal<bool> = Signal::global(|| false);
static GRAB: GlobalSignal<Option<Push>> = Signal::global(|| None);

const PENS: [(Brush, &str, &str); 4] = [
    (Brush::Push, "Đẩy", "Kéo ảnh theo tay: thu cằm, thon tay, chỉnh nếp áo"),
    (Brush::Shrink, "Thu nhỏ", "Tô lên chỗ cần nhỏ lại"),
    (Brush::Grow, "Phồng to", "Tô lên chỗ cần đầy hơn"),
    (Brush::Restore, "Khôi phục", "Tô để trả lại như trước khi nắn tay"),
];

pub fn reset() {
    *GRAB.write() = None;
    *PEEK.write() = false;
    PEN.write().0 = None;
}

/// Esc, Enter: đang cầm cọ thì buông cọ. -> có cọ để buông không
pub fn cancel() -> bool {
    *GRAB.write() = None;
    PEN.write().0.take().is_some()
}

pub fn size(up: bool) {
    PEN.with_mut(|p| p.1 = (p.1 * if up { 1.15 } else { 1.0 / 1.15 }).clamp(0.005, 0.30));
}

pub fn say() -> &'static str {
    match PEN.read().0 {
        Some(Brush::Push) => "Kéo ảnh theo tay, [ ] đổi cỡ cọ",
        Some(Brush::Restore) => "Tô để trả lại như trước khi nắn tay, [ ] đổi cỡ cọ",
        Some(_) => "Tô lên chỗ cần chỉnh, [ ] đổi cỡ cọ",
        None => "",
    }
}

/// Điểm trên ảnh đang hiện (chưa cắt) -> điểm trên ảnh gốc, theo cạnh dài.
fn source(x: f32, y: f32) -> Pt {
    let (e, p, [w, h]) = (seen(), current().unwrap_or_default(), sides());
    let (iw, ih) = (p.w.max(1) as f64, p.h.max(1) as f64);
    let (sx, sy) = Bend::new(iw as usize, ih as usize, &e.live()).source(x as f64 * iw, y as f64 * ih);
    [(sx / iw) as f32 * w, (sy / ih) as f32 * h]
}

/// Ngược lại: điểm trên ảnh gốc -> phần của ảnh đang hiện (chưa cắt).
fn shown_at(q: Pt) -> Pt {
    let [w, h] = sides();
    let want = [q[0] / w, q[1] / h];
    let mut p = want;
    for _ in 0..12 {
        let s = source(p[0], p[1]);
        p = [p[0] + want[0] - s[0] / w, p[1] + want[1] - s[1] / h];
    }
    p
}

pub fn hand(what: &str, x: f32, y: f32) {
    let (how, r, k) = *PEN.peek();
    let Some(how) = how else { return };
    let (x, y) = uncut(&seen(), x, y);
    let at = source(x, y).map(|v| (v * 1e5).round() / 1e5);
    if what == "down" {
        let [w, _] = sides();
        let step = source(x + 0.01 / w, y);
        *GRAB.write() = Some(Push { how, r: r * (step[0] - at[0]).hypot(step[1] - at[1]) / 0.01, k, pts: vec![at] }); // Transform phóng ảnh thì cỡ cọ đổi theo
    } else if let Some(s) = GRAB.write().as_mut() {
        if s.pts.last() != Some(&at) { s.pts.push(at) }
    }
    let Some(s) = GRAB.peek().clone() else { return };
    if what == "up" {
        *GRAB.write() = None;
        let name = PENS.iter().find(|p| p.0 == how).map_or("", |p| p.1);
        alter(&format!("Nắn tay: {name}"), true, |l| l.shape.push.push(s.clone()));
    } else if let Some(p) = current() {
        let mut e = p.edit;
        e.local.shape.push.push(s);
        *DRAFT.write() = Some(e);
    }
}

pub fn choose(i: Option<usize>) {
    *WHO.write() = i;
}

/// Kéo một thanh: mức chung thì bỏ mức riêng của thanh đó; đang chọn một người thì chỉ ghi cho người ấy.
fn set(s: &mut Shape, k: usize, v: f32, who: Option<(usize, &shape::Body)>) {
    let Some((i, b)) = who else {
        s.all[k] = v;
        s.own.iter_mut().for_each(|o| o.v[k] = None);
        s.own.retain(|o| o.v.iter().any(|v| v.is_some()));
        return;
    };
    let at = s.own.iter().position(|o| shape::nearest(b, o.at) == Some(i)).unwrap_or_else(|| {
        s.own.push(Own { at: round(b.people[i].middle()), v: [None; DIALS] });
        s.own.len() - 1
    });
    s.own[at].v[k] = Some(v);
}

/// Số của từng người trên ảnh, và vòng cỡ cọ.
#[component]
pub fn Shapes() -> Element {
    let Some(p) = current() else { return rsx! {} };
    let (e, pen, who) = (seen(), *PEN.read(), *WHO.read());
    let [cx, cy, cw, ch] = e.crop().unwrap_or([0.0, 0.0, 1.0, 1.0]);
    let tags: Vec<Pt> = refine::body(p.id).filter(|b| b.people.len() > 1).map_or(vec![], |b| {
        b.people.iter().map(|q| {
            let at = if q.face.is_empty() { [q.middle()[0], q.at[1] * b.size[1]] } else { let (t, c) = (q.face[10], q.face[152]); [t[0] + 0.3 * (t[0] - c[0]), t[1] + 0.3 * (t[1] - c[1])] };
            let [x, y] = shown_at([at[0], at[1].max(0.0)]);
            [(x - cx) / cw, (y - cy) / ch]
        }).collect()
    });
    rsx! {
        if pen.0.is_some() {
            div { class: "grip bare", i { class: "ring", style: "width:{pen.1 * 2.0 / (cw * sides()[0]) * 100.0}%" } }
        }
        for (i, [x, y]) in tags.into_iter().enumerate().filter(|t| t.1.iter().all(|v| (0.0..=1.0).contains(v))) {
            b { key: "{i}", class: if who == Some(i) { "tag on" } else { "tag" }, "data-pad": "tag", "data-h": "{i}", style: "left:{x * 100.0}%;top:{y * 100.0}%", "{i + 1}" }
        }
    }
}

#[component]
pub fn ShapeBox() -> Element {
    use_effect(|| {
        *WHO.write() = None;
        if let Some(id) = *NOW.read() { refine::measure_body(id) }
    });
    let Some(p) = current() else { return rsx! {} };
    let (s, pen) = (seen().local.shape, *PEN.read());
    let body = refine::body(p.id);
    let n = body.as_ref().map_or(0, |b| b.people.len());
    let who = WHO.read().filter(|i| *i < n);
    let now = match (&body, who) { (Some(b), Some(i)) => shape::values(b, &s)[i], _ => s.all };
    let say = match n {
        _ if body.is_none() => refine::describe_body(&p),
        0 => "Không thấy người nào đủ lớn trong ảnh. Vẫn dùng được các cọ Nắn tay.".into(),
        1 => "Kéo nhẹ tay: khoảng 10 đến 40 là tự nhiên nhất. App cố giữ các đường thẳng ở nền không bị cong.".into(),
        _ => format!("Có {n} người. Chọn số để chỉnh riêng từng người, hoặc bấm vào số trên ảnh."),
    };
    let none = body.is_some() && n == 0;
    let row = move |(k, (name, ..)): (usize, (&'static str, bool, f32))| {
        let body = refine::body(p.id);
        rsx! {
            Slide { key: "{name}", name, v: now[k], min: -100.0, max: 100.0, on: move |(v, last): (f32, bool)| {
                let who = who.and_then(|i| body.as_deref().map(|b| (i, b)));
                let label = match who { Some((i, _)) => format!("Nắn dáng người {}: {name}", i + 1), None => format!("Nắn dáng: {name}") };
                alter(&label, last, |l| set(&mut l.shape, k, v, who));
            } }
        }
    };
    rsx! {
        section { class: "panel open toolbox",
            Tabs { here: Tool::Shape }
            div { class: "pb",
                p { class: "hint", role: "status", "{say}" }
                if n > 1 {
                    div { class: "who",
                        button { class: if who.is_none() { "on" }, onclick: |_| choose(None), "Mọi người" }
                        for i in 0..n { button { key: "{i}", class: if who == Some(i) { "on" }, title: "Chỉ chỉnh người số {i + 1} (tính từ trái)", onclick: move |_| choose(Some(i)), "{i + 1}" } }
                    }
                }
                div { class: if none { "off" },
                    h2 { "Khuôn mặt" }
                    {SLIDERS.into_iter().enumerate().filter(|s| s.1.1).map(&row)}
                    h2 { "Cơ thể" }
                    {SLIDERS.into_iter().enumerate().filter(|s| !s.1.1).map(&row)}
                }
                h2 { "Nắn tay" }
                div { class: "tabs3", for (b, name, tip) in PENS { button { key: "{name}", class: if pen.0 == Some(b) { "on" }, title: tip, onclick: move |_| { let now = PEN.peek().0; PEN.write().0 = (now != Some(b)).then_some(b) }, "{name}" } } }
                Slide { name: "Size", v: pen.1 * 100.0, min: 0.5, max: 30.0, step: 0.1, rest: 6.0, on: |(v, _): (f32, bool)| PEN.write().1 = v / 100.0 }
                Slide { name: "Độ mạnh", v: pen.2, min: 1.0, max: 100.0, rest: 50.0, on: |(v, _): (f32, bool)| PEN.write().2 = v }
                div { class: "pair",
                    button { disabled: s.push.is_empty(), onclick: |_| alter("Bỏ nét nắn tay", true, |l| { l.shape.push.pop(); }), "Bỏ nét cuối" }
                    button { disabled: s.push.is_empty(), title: "Bỏ mọi nét nắn tay, các thanh giữ nguyên", onclick: |_| alter("Xoá hết nét nắn tay", true, |l| l.shape.push.clear()), "Xoá hết nét" }
                }
                div { class: "pair",
                    button { disabled: !s.on(), title: "Nhấn giữ để thấy ảnh lúc chưa nắn", onpointerdown: |_| *PEEK.write() = true, onpointerup: |_| *PEEK.write() = false, onpointerleave: |_| if *PEEK.peek() { *PEEK.write() = false }, "Giữ để so sánh" }
                    button { disabled: !s.on(), title: "Đưa mọi người về như cũ, bỏ cả nét nắn tay", onclick: |_| alter("Bỏ nắn dáng", true, |l| l.shape = Shape::default()), "Bỏ nắn dáng" }
                }
                button { class: "main full", onclick: |_| tools::hold(Tool::None), "Xong" }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use ces_core::shape::{Body, Person};

    #[test]
    fn a_level_goes_to_one_person_or_everyone() {
        let who = |x: f32| Person { at: [x - 0.05, 0.1, 0.1, 0.8], pts: vec![[x, 0.3]; 33], seen: vec![1.0; 33], half: [0.01; 8], torso: [[0.05; 9]; 2], face: vec![] };
        let b = Body { size: [1.0, 0.7], people: vec![who(0.2), who(0.7)], w: 2, h: 2, map: vec![0; 4], lines: vec![] };
        let mut s = Shape::default();
        set(&mut s, 7, 30.0, None);
        set(&mut s, 7, 80.0, Some((1, &b)));
        set(&mut s, 10, 20.0, Some((1, &b)));
        assert_eq!(s.own.len(), 1);
        let v = shape::values(&b, &s);
        assert_eq!((v[0][7], v[1][7], v[0][10], v[1][10]), (30.0, 80.0, 0.0, 20.0));
        set(&mut s, 7, 10.0, None); // kéo mức chung: mức riêng của thanh đó bỏ đi, thanh khác giữ
        let v = shape::values(&b, &s);
        assert_eq!((v[1][7], v[1][10]), (10.0, 20.0));
        set(&mut s, 10, 0.0, None);
        assert!(s.own.is_empty());
    }
}
